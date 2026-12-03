import discord
import random
import string
import json
import asyncio
import os
import qrcode
import configparser
import io
import psutil
import datetime
from discord.ext import commands
from utils import *
import chat_exporter  # Import the chat-exporter module
import platform
from rich.table import Table
from rich.console import Console

# Initialize the console for rich output
console = Console()

config = configparser.ConfigParser()
config.read('config.ini')

embed_color = int(config['EmbedSettings']['embed_color'], 16)
footer_text = config['EmbedSettings']['footer_text']
icon_url = config['EmbedSettings']['icon_url']
thumbnail_url = config['EmbedSettings']['thumbnail_url']
loading_url = config['EmbedSettings']['loading_url']
ltc_image = config['EmbedSettings']['ltc_image']
tick_image = config['EmbedSettings']['tick_image']

TATUM_APIKEY = config['APIKeys']['TATUM_APIKEY']

mm_log_channel_id = int(config['ChannelSettings']['mm_log_channel_id'])
category_id = int(config['ChannelSettings']['category_id'])

admin_role_id = int(config['RoleSettings']['admin_role_id'])

show_sender_receiver = config.getboolean('DisplaySettings', 'show_sender_receiver', fallback=False)

start_time = datetime.datetime.now()

console = Console()

ascii_art = """[bold magenta]
                ┏┓┓     ┓    ┳┓    
                ┃ ┃┏┓┓┏┏┫┏┓  ┣┫┏┓╋┏
                ┗┛┗┗┻┗┻┗┻┗   ┻┛┗┛┗┛
                
[/bold magenta]"""

intents = discord.Intents.all()
bot = commands.Bot(command_prefix='/', intents=intents)

@bot.event
async def on_ready():
    os.system("cls" if os.name == "nt" else "clear")  # Clear console first
    console.print(ascii_art)  # Print ASCII Art instantly

    # Add persistent views
    bot.add_view(PersistentCreateTicket())

    # Sync commands in the background
    bot.loop.create_task(sync_commands())

    # Update presence
    await bot.change_presence(activity=discord.Game(name="Your Bot Status"))

    # Small delay for smooth console update
    await asyncio.sleep(1)
    await update_console()  # Call as async since it interacts with bot.user

async def sync_commands():
    await bot.tree.sync()
    console.print("[bold green]Commands Synced! ✅[/bold green]")

async def update_console():
    os.system("cls" if os.name == "nt" else "clear")
    console.print(ascii_art)

    # Get the server name (assuming the bot is in only one server)
    guild = bot.guilds[0] if bot.guilds else None
    server_name = guild.name if guild else "Unknown"

    # Styled table output
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Setting", style="bold yellow", justify="center", width=25)
    table.add_column("Status", style="bold green", justify="center", width=30)

    table.add_row("Bot Name", bot.user.name)
    table.add_row("Server", server_name)  # Display the actual server name
    table.add_row("Developer", "soumen_mandal")
    table.add_row("Support Server", ".gg/claude-bots")  # Display the actual server name

    console.print(table)

    # Ensure bot.user is available before accessing it
    if bot.user:
        console.print(f"[bold green]Logged in as:[/bold green] {bot.user.name} ({bot.user.id})")
    else:
        console.print("[bold red]Bot user not available![/bold red]")


@bot.tree.command(name="ticket-panel", description="Displays the ticket panel embed")
async def ticket_panel(interaction: discord.Interaction):
    await interaction.response.defer()
    
    member = interaction.user
    guild = interaction.guild
    required_role = discord.utils.get(guild.roles, id=admin_role_id)

    # Check if the role exists and if the user has it
    if not required_role or required_role not in member.roles:
        await interaction.followup.send("❌ You don't have permission to use this command.", ephemeral=True)
        return

    embed = discord.Embed(
        title="Bots-Busket Auto MM",
        description="""**Create a ticket to get started with your deals!**
Our bot will guide you through the process. Please make sure to check:

> Create a ticket to get started with your deals!

> Our bot will guide you through the process. Please make sure to check:

__Check:__
Rules — <#1347078753615876127>  
Terms of services — <#1346114264934387772>

__Note:__

- The bot does not charge any fees.  
- We can only hold LTC.  
- Always select the sender and receiver carefully to ensure a smooth transaction.

__Support:__

If you are facing any issues, please create a support ticket from <#1346114334807556106> and explain everything in detail. Kindly wait patiently for assistance.
""",
        color=embed_color
    )
    embed.set_footer(text=footer_text, icon_url=icon_url)
    embed.set_thumbnail(url=thumbnail_url)

    view = PersistentCreateTicket()

    await interaction.followup.send(embed=embed, view=view)




class PersistentCreateTicket(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None) 

    @discord.ui.button(label="Create Ticket", style=discord.ButtonStyle.grey, custom_id="CreateTicket")
    async def create_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = UserIdModal()
        await interaction.response.send_modal(modal)

class UserIdModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="User ID Input")
        self.deal_details = discord.ui.TextInput(label="Deal Details (Optional)", required=False)
        self.tos = discord.ui.TextInput(label="Terms of Service (Optional)", required=False)
        self.add_item(self.deal_details)
        self.add_item(self.tos)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer() 
        deal_details = self.deal_details.value
        tos = self.tos.value

        try:
            deal_id = ''.join(random.choices(string.ascii_uppercase + string.digits, k=7))

            category = interaction.guild.get_channel(category_id)

            if category is None or not isinstance(category, discord.CategoryChannel):
                await interaction.followup.send("Invalid category ID.", ephemeral=True)
                return

            new_channel = await interaction.guild.create_text_channel(
                name=f"mm-{interaction.user.name}",
                category=category
            )

            # Set permissions for the new channel
            await new_channel.set_permissions(interaction.guild.default_role, read_messages=False)  # Remove view permissions from @everyone
            await new_channel.set_permissions(interaction.user, read_messages=True, send_messages=True)  # Allow creator to view and send messages

            # Update the channel topic with the deal ID
            await new_channel.edit(topic=f"{deal_id}")

            deal_info = {
                "deal_id": deal_id,
                "channel_id": new_channel.id,
                "sender": None,
                "receiver": None,
                "deal_amount_usd": None,
                "amount_in_ltc": None,
                "timestamp": interaction.created_at.isoformat(),
            }

            data = load_data()
            data[deal_id] = deal_info
            save_data(data)

            # Initial embed to ask for the other user's ID
            initial_embed = discord.Embed(
                title="Martingale AUTO MM",
                description=(
                    f"||Deal ID: {deal_id}||\n\n"
                    f"__**Minimum Amount: $0.06**__\n\n- Buyers and sellers must join our guild before creating a ticket.\n- Share your User ID (not your username). If you're unsure how to find it, follow the guide below.\n- Ensure to discuss and agree on terms before making any payment.\n\n__**NOTE:**__\n\n- Keep all deal-related chats within this ticket.\n- Our bot will not DM you; report suspicious DMs to staff immediately.\n- Please read the following before proceeding: [Tos.](https://discord.com/channels/1354492674463367219/1354591571726700618/1361056729609146378)\n- If you need assistance with your deal, create a ticket here: [Support Ticket.](https://discord.com/channels/1354492674463367219/1354591489212289297/1359881274973618196)\n\n"
                    f"**Deal Details:** ```{deal_details if deal_details else 'Not provided'}```\n"
                    f"**Terms of Service:** ```{tos if tos else 'Not provided'}```"
                ),
                color=embed_color
            )
            initial_embed.set_footer(text=footer_text, icon_url=icon_url)  
            initial_embed.set_thumbnail(url=thumbnail_url)
            await new_channel.send(embed=initial_embed)

            # Add a more clear instruction with a separate embed
            user_id_embed = discord.Embed(
                title="Share User ID",
                description=(
                    "**Please provide the User ID of the person you want to trade with**\n\n"
                    "__**How to Find User ID:**__\n"
                    "1. Enable Developer Mode in Settings > Advanced\n"
                    "2. Right-click on the username\n"
                    "3. Click 'Copy ID'\n"
                    "4. Paste it in this channel\n\n"
                    "__**Important:**__\n"
                    "- Make sure the user is in this server\n"
                    "- User ID is a sequence of numbers (e.g., 123456789012345678)\n"
                    "- Do not send their username or nickname"
                ),
                color=embed_color
            )
            user_id_embed.set_footer(text=f"{footer_text} • Waiting for User ID", icon_url=icon_url)
            await new_channel.send(embed=user_id_embed)

            await interaction.followup.send(f"- **Middleman Ticket Created: {new_channel.mention}**", ephemeral=True)

            # Wait for the creator to provide the other user's ID
            def check(m):
                return m.author == interaction.user and m.channel == new_channel

            try:
                # Wait for the user ID message
                message = await interaction.client.wait_for('message', check=check, timeout=1800)
                user_id = message.content.strip()
                
                # Validate that the input is a valid user ID
                if not user_id.isdigit():
                    await new_channel.send("Please enter a valid user ID (numbers only). Try again.")
                    return
                    
                user = interaction.guild.get_member(int(user_id))
                if user is None:
                    await new_channel.send("That user is not in this server. Please enter a valid user ID.")
                    return

                # Add the user to the channel
                await new_channel.set_permissions(user, read_messages=True, send_messages=True)
                
                # Send the role selection embed
                embed = discord.Embed(
                    title="Choose Your Role in This Transaction",
                    description=(
                        f"Before proceeding, both users must select their roles in this transaction. "
                        f"Please click the appropriate button below to identify yourself as either the Sender or Receiver.\n\n"
                        f"__**Role Definitions:**__\n"
                        f"• **Sender** - The person who will be sending the payment\n"
                        f"• **Receiver** - The person who will be receiving the payment\n\n"
                        f"**IMPORTANT:** Both users must select their roles before the transaction can continue."
                    ),
                    color=embed_color
                )
                embed.add_field(name="Receiver Role", value=f"None", inline=True)
                embed.add_field(name="Sender Role", value=f"None", inline=True)
                embed.set_footer(text=footer_text, icon_url=icon_url)  
                view = RoleSelectorView(creator=interaction.user, other_user=user)

                await new_channel.send(f"{user.mention} has been added to the ticket.", embed=embed, view=view)
                
            except asyncio.TimeoutError:
                await new_channel.send("You took too long to provide a user ID. Please close this ticket and try again.")
            
        except Exception as e:
            await interaction.followup.send(f"An error occurred: {e}", ephemeral=True)

class RoleSelectorView(discord.ui.View):
    def __init__(self, creator: discord.Member, other_user: discord.Member):
        super().__init__(timeout=None)
        self.creator = creator
        self.other_user = other_user
        self.sender = None
        self.receiver = None

    async def get_deal_id(self, interaction: discord.Interaction):
        # Extract the deal ID from the channel topic
        return interaction.channel.topic

    def save_to_json(self, deal_id: str, buyer_id: int, seller_id: int):
        # Define the file path to the Data.json inside the Database folder
        file_path = 'Database/Data.json'

        # Load the JSON file
        with open(file_path, 'r') as f:
            data = json.load(f)

        # Update the sender and receiver information in the deal entry
        if deal_id in data:
            data[deal_id]['sender'] = buyer_id
            data[deal_id]['receiver'] = seller_id

        # Save the updated data back to the file
        with open(file_path, 'w') as f:
            json.dump(data, f, indent=4)

    @discord.ui.button(label="💰 Receiver", style=discord.ButtonStyle.primary)
    async def seller_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.sender and interaction.user.id == self.sender.id:
            await interaction.response.send_message("You cannot select yourself as both sender and receiver.", ephemeral=True)
            return

        self.receiver = interaction.user
        
        # We no longer automatically assign the other user as sender
        # self.sender = self.other_user if interaction.user == self.creator else self.creator

        await self.update_roles(interaction)

    @discord.ui.button(label="📤 Sender", style=discord.ButtonStyle.success)
    async def buyer_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.receiver and interaction.user.id == self.receiver.id:
            await interaction.response.send_message("You cannot select yourself as both sender and receiver.", ephemeral=True)
            return

        self.sender = interaction.user
        
        # We no longer automatically assign the other user as receiver
        # self.receiver = self.other_user if interaction.user == self.creator else self.creator

        await self.update_roles(interaction)

    @discord.ui.button(label="Reset", style=discord.ButtonStyle.blurple)
    async def reset_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Only allow resetting your own role
        if self.sender and self.sender.id == interaction.user.id:
            self.sender = None
        if self.receiver and self.receiver.id == interaction.user.id:
            self.receiver = None
        await self.update_roles(interaction)

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.green)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        if not self.sender or not self.receiver:
            await interaction.followup.send("Both sender and receiver need to be selected before confirming.", ephemeral=True)
            return
            
        # Check if both users have selected their roles
        participants = [self.creator.id, self.other_user.id]
        if self.sender.id not in participants or self.receiver.id not in participants:
            await interaction.followup.send("Both users must select their roles.", ephemeral=True)
            return

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        deal_id = await self.get_deal_id(interaction)
        self.save_to_json(deal_id, self.sender.id, self.receiver.id)

        await interaction.followup.send("Roles confirmed!", ephemeral=True)

        try:
            embed = discord.Embed(
                title="Amount of Deal",
                description=f"{self.receiver.mention}, please enter the amount of the deal in USD.",
                color=0xffff00
            )
            await interaction.channel.send(embed=embed)

            def check(m):
                return m.author == self.receiver and m.channel == interaction.channel

            while True:
                try:
                    message = await interaction.client.wait_for('message', check=check, timeout=1800)
                    amount = float(message.content)
                    confirmation_embed = discord.Embed(
                        title="Deal Amount Confirmation",
                        description=f"- Amount : **${amount:.2f} USD**\n\n- Accept or Reject the deal.",
                        color=embed_color
                    )
                    confirmation_embed.set_footer(text=footer_text, icon_url=icon_url)  
                    view = DealConfirmationView(self.sender, self.receiver, amount)
                    await interaction.channel.send(f"{self.sender.mention}",embed=confirmation_embed, view=view)

                    # Wait for the sender's decision
                    await view.wait()

                    if view.confirmed:
                        break  # Deal is accepted, proceed with the next step

                except ValueError:
                    await interaction.channel.send(f"{self.receiver.mention}, please enter a valid number for the deal amount (e.g., 100.00).")
                except asyncio.TimeoutError:
                    try:
                        await interaction.channel.send(f"{self.receiver.mention}, you took too long to respond. Please try again later.")
                    except discord.errors.NotFound:
                        # Channel no longer exists, nothing we can do
                        pass
                    break
        except discord.errors.NotFound:
            # Channel no longer exists, nothing we can do
            pass

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.red)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        # Send embed about the cancellation
        embed = discord.Embed(
            title="Transaction Cancelled",
            description="This transaction has been cancelled. The channel will be deleted in 15 seconds.",
            color=discord.Color.red()
        )
        await interaction.followup.send(embed=embed)

        # Wait 15 seconds and delete the channel
        await asyncio.sleep(15)
        await interaction.channel.delete()

    async def update_roles(self, interaction: discord.Interaction):
        embed = interaction.message.embeds[0]
        
        # Preserve the description if it exists
        description = embed.description
        
        # Clear fields but keep the description
        embed.clear_fields()

        seller_mention = self.receiver.mention if self.receiver else "None"
        buyer_mention = self.sender.mention if self.sender else "None"

        embed.add_field(name="👤 Receiver Role", value=seller_mention, inline=True)
        embed.add_field(name="👤 Sender Role", value=buyer_mention, inline=True)
        
        # Add a reminder that both users need to select their roles
        if not self.sender or not self.receiver:
            embed.add_field(
                name="⚠️ Action Required", 
                value="Both users must select their own roles using the buttons below before proceeding.", 
                inline=False
            )
        else:
            embed.add_field(
                name="✅ Roles Selected", 
                value="Both users have selected their roles. You can now confirm to proceed.", 
                inline=False
            )

        await interaction.message.edit(embed=embed)
        await interaction.response.send_message(f"Roles updated:\nSender: {buyer_mention}\nReceiver: {seller_mention}", ephemeral=True)


# Load payment check settings from config
check_interval = int(config['PaymentCheckSettings']['check_interval'])
initial_check_time = int(config['PaymentCheckSettings']['initial_check_time'])
rescan_check_time = int(config['PaymentCheckSettings']['rescan_check_time'])

# Calculate max checks based on total time and interval
initial_max_checks = initial_check_time // check_interval
rescan_max_checks = rescan_check_time // check_interval

class RescanView(discord.ui.View):
    def __init__(self, ltc_wallet_address2, sender, receiver, amount):
        super().__init__(timeout=None)
        self.ltc_wallet_address = ltc_wallet_address2
        self.sender = sender
        self.receiver = receiver
        self.amount = amount

    @discord.ui.button(label=f"Rescan ({rescan_check_time//60} min)", style=discord.ButtonStyle.primary)
    async def rescan_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            await interaction.response.send_message("Only the sender can rescan for payment.", ephemeral=True)
            return

        await interaction.response.defer()
        
        embed = discord.Embed(
            title="Rescanning Payment",
            description=(
                "Checking for payment again...\n\n"
                f"⏱️ This rescan will last for {rescan_check_time//60} minutes"
            ),
            color=embed_color
        )
        embed.set_footer(text=footer_text, icon_url=icon_url)
        embed.set_thumbnail(url=loading_url)
        
        await interaction.followup.send(embed=embed)
        
        # Create new instance of RescanConfirmationView and start checking balance
        view = RescanConfirmationView(self.ltc_wallet_address, self.sender, self.receiver, self.amount)
        asyncio.create_task(view.check_balance_rescan(interaction.channel))

    @discord.ui.button(label="Cancel Deal", style=discord.ButtonStyle.red)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            await interaction.response.send_message("Only the sender can cancel the deal.", ephemeral=True)
            return

        await interaction.response.defer()
        
        embed = discord.Embed(
            title="Deal Cancelled",
            description="The deal has been cancelled due to no payment detection. This channel will be deleted in 15 seconds.",
            color=discord.Color.red()
        )
        embed.set_footer(text=footer_text, icon_url=icon_url)
        embed.set_thumbnail(url=thumbnail_url)
        
        await interaction.followup.send(embed=embed)
        
        # Wait 15 seconds and delete the channel
        await asyncio.sleep(15)
        await interaction.channel.delete()

class RescanConfirmationView(discord.ui.View):
    def __init__(self, ltc_wallet_address2, sender, receiver, amount):
        super().__init__(timeout=None)
        self.ltc_wallet_address = ltc_wallet_address2
        self.sender = sender
        self.receiver = receiver
        self.amount = amount
        self.payment_channel = None
        self.pending_detected = False
        self.pending_sent = False
        self.dealid = None

    async def check_balance_rescan(self, channel):
        self.payment_channel = channel
        max_checks = rescan_max_checks  # Use configured value
        check_count = 0

        while check_count < max_checks or self.pending_detected:
            balance_data = get_ltc_balance(self.ltc_wallet_address)
            
            if balance_data:
                incoming = float(balance_data["incoming"])
                incoming_pending = float(balance_data["incomingPending"])

                ltc_to_usd = get_ltc_to_usd_exchange_rate()

                if incoming_pending > 0 and not self.pending_detected:
                    pending_amount_usd = incoming_pending * ltc_to_usd
                    pending_embed = discord.Embed(
                        title="Pending Payment Detected",
                        description=(
                            f"> A Pending Transaction Is Detected.\n\n"
                            f"- ${pending_amount_usd:.2f} USD ({incoming_pending:.4f} LTC)"
                        ),
                        color=embed_color
                    )
                    pending_embed.set_footer(text=f"{footer_text} • Awaiting confirmation", icon_url=icon_url)
                    pending_embed.set_thumbnail(url=loading_url)

                    await self.payment_channel.send(embed=pending_embed)
                    self.pending_detected = True
                    self.pending_sent = True

                if self.pending_detected and incoming_pending == 0 and incoming > 0:
                    confirmed_amount_usd = incoming * ltc_to_usd
                    confirmed_embed = discord.Embed(
                        title="Payment Received",
                        description=(
                            f"> The Pending Transaction Is Now Confirmed.\n\n"
                            f"- **{confirmed_amount_usd:.2f} USD ({incoming:.4f} LTC)**\n\n"
                        ),
                        color=0x00FF00
                    )

                    view = PaymentActionView(sender=self.sender, receiver=self.receiver, amount=incoming)

                    confirmed_embed.set_footer(text=f"{footer_text} • Payment Confirmed", icon_url=icon_url)
                    confirmed_embed.set_thumbnail(url=tick_image)

                    await self.payment_channel.send(embed=confirmed_embed, view=view)
                    return True

            if not self.pending_detected:
                check_count += 1

            await asyncio.sleep(check_interval)  # Use configured interval

        if check_count >= max_checks and not self.pending_detected:
            timeout_embed = discord.Embed(
                title="Payment Not Detected",
                description=(
                    "No payment was detected during rescan.\n\n"
                    "Please choose an option below:\n"
                    "• **Rescan** - Check for payment again\n"
                    "• **Cancel Deal** - Cancel the deal and close the ticket"
                ),
                color=discord.Color.red()
            )
            timeout_embed.set_footer(text=footer_text, icon_url=icon_url)
            timeout_embed.set_thumbnail(url=thumbnail_url)
            
            view = RescanView(self.ltc_wallet_address, self.sender, self.receiver, self.amount)
            await self.payment_channel.send(embed=timeout_embed, view=view)
            return False

class DealConfirmationView(discord.ui.View):
    def __init__(self, sender, receiver, amount):
        super().__init__(timeout=None)
        self.sender = sender
        self.receiver = receiver
        self.amount = amount
        self.dealid = None
        self.confirmed = False  
        self.ltc_wallet_address = None
        self.payment_channel = None
        self.pending_sent = False 
        self.pending_detected = False 

    async def check_balance(self, ltc_wallet_address2):
        max_checks = initial_max_checks  # Use configured value
        check_count = 0

        while check_count < max_checks or self.pending_detected:
            balance_data = get_ltc_balance(ltc_wallet_address2)
            
            if balance_data:
                incoming = float(balance_data["incoming"])
                incoming_pending = float(balance_data["incomingPending"])

                ltc_to_usd = get_ltc_to_usd_exchange_rate()

                if incoming_pending > 0 and not self.pending_detected:
                    pending_amount_usd = incoming_pending * ltc_to_usd
                    pending_embed = discord.Embed(
                        title="Pending Payment Detected",
                        description=(
                            f"> A Pending Transaction Is Detected.\n\n"
                            f"- ${pending_amount_usd:.2f} USD ({incoming_pending:.4f} LTC)"
                        ),
                        color=embed_color
                    )
                    pending_embed.set_footer(text=f"{footer_text} • Awaiting confirmation", icon_url=icon_url)
                    pending_embed.set_thumbnail(url=loading_url)

                    await self.payment_channel.send(embed=pending_embed)
                    self.pending_detected = True
                    self.pending_sent = True

                if self.pending_detected and incoming_pending == 0 and incoming > 0:
                    confirmed_amount_usd = incoming * ltc_to_usd
                    confirmed_embed = discord.Embed(
                        title="Payment Received",
                        description=(
                            f"> The Pending Transaction Is Now Confirmed.\n\n"
                            f"- **{confirmed_amount_usd:.2f} USD ({incoming:.4f} LTC)**\n\n"
                        ),
                        color=0x00FF00
                    )

                    view = PaymentActionView(sender=self.sender, receiver=self.receiver, amount=incoming)

                    confirmed_embed.set_footer(text=f"{footer_text} • Payment Confirmed", icon_url=icon_url)
                    confirmed_embed.set_thumbnail(url=tick_image)

                    database_folder = "Database"
                    data_file = os.path.join(database_folder, "Data.json")

                    os.makedirs(database_folder, exist_ok=True)

                    if os.path.exists(data_file):
                        with open(data_file, 'r') as file:
                            data = json.load(file)
                    else:
                        data = {}

                    if self.dealid in data:
                        data[self.dealid]["received_amount_ltc"] = incoming
                        data[self.dealid]["received_amount_usd"] = confirmed_amount_usd
                        data[self.dealid]["deal_amount_usd"] = confirmed_amount_usd  # Add this line
                        
                        # Save the updated data
                        with open(data_file, 'w') as file:
                            json.dump(data, file, indent=4)

                    await self.payment_channel.send(embed=confirmed_embed, view=view)
                    break

            if not self.pending_detected:
                check_count += 1

            await asyncio.sleep(check_interval)  # Use configured interval

        if check_count >= max_checks and not self.pending_detected:
            timeout_embed = discord.Embed(
                title="Payment Not Detected",
                description=(
                    "No payment was detected within the time limit.\n\n"
                    "Please choose an option below:\n"
                    "• **Rescan** - Check for payment again\n"
                    "• **Cancel Deal** - Cancel the deal and close the ticket"
                ),
                color=discord.Color.red()
            )
            timeout_embed.set_footer(text=footer_text, icon_url=icon_url)
            timeout_embed.set_thumbnail(url=thumbnail_url)
            
            view = RescanView(ltc_wallet_address2, self.sender, self.receiver, self.amount)
            await self.payment_channel.send(embed=timeout_embed, view=view)



    @discord.ui.button(label="Accept", style=discord.ButtonStyle.green)
    async def accept_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            await interaction.response.send_message("Only the sender can accept the deal.", ephemeral=True)
            return

        # Defer the interaction response first
        await interaction.response.defer()
        
        self.payment_channel = interaction.channel
        self.confirmed = True
        
        # Disable all buttons
        for child in self.children:
            child.disabled = True
            
        # Edit the original message with disabled buttons
        await interaction.message.edit(view=self)

        # Update the footer of the original embed
        confirmation_embed = interaction.message.embeds[0]
        confirmation_embed.set_footer(text=f"Deal accepted by {self.sender.display_name}")
        await interaction.message.edit(embed=confirmation_embed)

        # Generate new LTC address and calculate amount
        ltc_wallet_address, private_key = create_new_ltc_address()
        ltc_to_usd = get_ltc_to_usd_exchange_rate()
        ltc_amount = self.amount / ltc_to_usd

        # Store deal data
        store_deal_data(interaction.channel.topic, ltc_wallet_address, private_key, ltc_amount, self.amount)
        self.dealid = interaction.channel.topic

        # Create and send payment embed
        payment_embed = discord.Embed(
            title="Waiting For Payment",
            description=(
                f"> Payment Credentials Are Given Below :\n\n"
                f"- **Address:** `{ltc_wallet_address}`\n"
                f"- **Amount to pay:** **{ltc_amount:.4f} LTC**\n\n"
                "> Your Payment Will Be Detected Automatically"
            ),
            color=embed_color
        )

        payment_embed.set_footer(text=footer_text, icon_url=icon_url)  
        payment_embed.set_thumbnail(url=ltc_image)

        view = PaymentEmbedView(ltc_wallet_address, ltc_amount)
        
        # Send the follow-up message
        await interaction.followup.send(embed=payment_embed, view=view)
        
        # Start balance checking task
        asyncio.create_task(self.check_balance(ltc_wallet_address))

    @discord.ui.button(label="Incorrect", style=discord.ButtonStyle.red)
    async def reject_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            await interaction.response.send_message("Only the sender can mark the amount as incorrect.", ephemeral=True)
            return

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        confirmation_embed = interaction.message.embeds[0]
        confirmation_embed.set_footer(text=f"Amount marked as incorrect by {self.sender.display_name}")
        await interaction.message.edit(embed=confirmation_embed)


        embed = discord.Embed(
            title="Amount of Deal",
            description=f"{self.receiver.mention}, please enter the amount of the deal in USD.",
            color=0xffff00
        )

        await interaction.channel.send(f"{self.receiver.mention}", embed=embed)

        self.confirmed = False

        def check(m):
            return m.author == self.receiver and m.channel == interaction.channel

        while True:
            try:
                message = await interaction.client.wait_for('message', check=check, timeout=1800)
                amount = float(message.content)
                confirmation_embed = discord.Embed(
                    title="Deal Amount Confirmation",
                    description=f"- Amount : **${amount:.2f} USD**\n\n- Accept or Reject the deal.",
                    color=embed_color
                )
                confirmation_embed.set_footer(text=footer_text, icon_url=icon_url)  
                confirmation_embed.set_thumbnail(url=thumbnail_url)
                view = DealConfirmationView(self.sender, self.receiver, amount)
                await interaction.channel.send(f"{self.sender.mention}",embed=confirmation_embed, view=view)

                # Wait for the sender's decision
                await view.wait()

                if view.confirmed:
                    break  # Deal is accepted, proceed with the next step

            except ValueError:
                await interaction.channel.send(f"{self.receiver.mention}, please enter a valid number for the deal amount (e.g., 100.00).")
            except asyncio.TimeoutError:
                await interaction.channel.send(f"{self.receiver.mention}, you took too long to respond. Please try again later.")
                break


class PaymentEmbedView(discord.ui.View):
    def __init__(self, ltc_wallet_address: str, ltc_amount: float):
        super().__init__(timeout=None)
        self.ltc_wallet_address = ltc_wallet_address
        self.ltc_amount = ltc_amount

    @discord.ui.button(label="Copy Address", style=discord.ButtonStyle.primary)
    async def copy_address(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            f"{self.ltc_wallet_address}", 
            ephemeral=True
        )
        await interaction.followup.send(
            f"{self.ltc_amount:.4f}", 
            ephemeral=True
        )

    @discord.ui.button(label="QR Code", style=discord.ButtonStyle.secondary)
    async def qr_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)  # Ensure we defer the response first and make it ephemeral
        qr_data = f"litecoin:{self.ltc_wallet_address}?amount={self.ltc_amount:.4f}"

        qr_image = qrcode.make(qr_data)

        buffer = io.BytesIO()
        qr_image.save(buffer, format='PNG')
        buffer.seek(0)

        qr_embed = discord.Embed(
            title="Scan to Pay",
            description="Scan the QR code below to pay with Litecoin.",
            color=embed_color
        )
        qr_embed.set_image(url="attachment://qr_code.png")

        await interaction.followup.send(embed=qr_embed, file=discord.File(fp=buffer, filename='qr_code.png'), ephemeral=True)







class PaymentActionView(discord.ui.View):
    def __init__(self, sender, receiver, amount):
        super().__init__(timeout=None)
        self.sender = sender
        self.receiver = receiver
        self.amount = amount

    @discord.ui.button(label="Release", style=discord.ButtonStyle.green)
    async def release_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            embed = discord.Embed(
                title="Unauthorized Action",
                description="> **Only the sender can release the payment.**",
                color=0xFFFFFF
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        confirm_view = ConfirmReleaseView(self.sender,self.receiver, self.amount)
        embed = discord.Embed(
            title="Release Payment Confirmation",
            description=(
                "> **Are you sure you want to release the payment?**\n\n"
                f"**Amount:** `{self.amount} USD`\n"
                "- Click the button below to confirm your action."
            ),
            color=0xFFFFFF
        )
        embed.set_footer(text=footer_text, icon_url=icon_url)
        embed.set_thumbnail(url=thumbnail_url)
        await interaction.response.send_message(embed=embed, view=confirm_view)

    @discord.ui.button(label="Refund", style=discord.ButtonStyle.red)
    async def refund_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user == self.sender:
            confirm_view = ConfirmRefundView(self.receiver, self.sender, self.amount, refund_initiator=self.sender)
            embed = discord.Embed(
                title="Refund Requested by Sender",
                description=(
                    f"> **Refund request initiated by** {self.sender.mention}.\n\n"
                    f"**Waiting for** {self.receiver.mention} **to confirm the refund.**"
                ),
                color=0xFFFFFF
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            await interaction.response.send_message(embed=embed, view=confirm_view)

        elif interaction.user == self.receiver:
            confirm_view = ConfirmRefundView(self.receiver, self.sender, self.amount, refund_initiator=self.receiver)
            embed = discord.Embed(
                title="Refund Requested by Receiver",
                description=(
                    f"> **Refund request initiated by** {self.receiver.mention}.\n\n"
                    f"**Waiting for** {self.sender.mention} **to confirm the refund.**"
                ),
                color=0xFFFFFF
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            await interaction.response.send_message(embed=embed, view=confirm_view)

class ConfirmReleaseView(discord.ui.View):
    def __init__(self, sender, receiver, amount):
        super().__init__(timeout=None)
        self.sender = sender
        self.receiver = receiver
        self.amount = amount

    @discord.ui.button(label="Confirm Release", style=discord.ButtonStyle.green)
    async def confirm_release(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user != self.sender:
            embed = discord.Embed(
                title="Unauthorized Action",
                description="> **Only the sender can confirm the release.**",
                color=embed_color
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        embed = discord.Embed(
            title="Payment Released",
            description=(f"- 💸 **Payment Is Now Released :** `{self.amount} LTC`\n\n- Please Provide Your Ltc Address."),
            color=embed_color
        )
        embed.set_footer(text=footer_text, icon_url=icon_url)
        embed.set_thumbnail(url=thumbnail_url)
        

        for child in self.children:
            child.disabled = True
        await interaction.message.edit(view=self)

        await interaction.channel.send(f"{self.receiver.mention}", embed=embed)

        def check(m):
            return m.author == self.receiver and m.channel == interaction.channel

        try:
            # Keep prompting for LTC address until a valid one is provided
            transaction_successful = False
            while not transaction_successful:
                msg = await interaction.client.wait_for('message', check=check, timeout=None)
                ltc_address = msg.content.strip()
                await interaction.channel.send(f"**> LTC ADDRESS :** `{ltc_address}`.")

                deal_id = interaction.channel.topic if interaction.channel.topic else "Unknown Deal ID"

                # Validate LTC address format (simple check)
                if not ltc_address.startswith('L') or len(ltc_address) < 26 or len(ltc_address) > 35:
                    error_embed = discord.Embed(
                        title="Invalid LTC Address",
                        description="The address you provided does not appear to be a valid Litecoin address.\n\n**Please provide a valid Litecoin address.**\n\nA Litecoin address should start with 'L' and be between 26-35 characters.",
                        color=discord.Color.red()
                    )
                    await interaction.channel.send(f"{self.receiver.mention}", embed=error_embed)
                    continue

                # Attempt to send the LTC
                result = await send_ltc(ltc_address, self.amount, interaction, deal_id)
                
                # If the transaction was successful (result is not None), break the loop
                if result is not None:
                    transaction_successful = True
                else:
                    # If transaction failed, ask for a new address
                    retry_embed = discord.Embed(
                        title="Transaction Failed",
                        description="Failed to send LTC. The address may be invalid or there was a network error.\n\n**Please provide a different Litecoin address.**",
                        color=discord.Color.red()
                    )
                    await interaction.channel.send(f"{self.receiver.mention}", embed=retry_embed)

        except asyncio.TimeoutError:
            await interaction.channel.send(f"{self.receiver.mention}, you did not provide an LTC address in time. Please try again.")

class ConfirmRefundView(discord.ui.View):
    def __init__(self, receiver, sender, amount, refund_initiator):
        super().__init__(timeout=None)
        self.receiver = receiver
        self.sender = sender
        self.amount = amount
        self.refund_initiator = refund_initiator

    @discord.ui.button(label="Confirm Refund", style=discord.ButtonStyle.red)
    async def confirm_refund(self, interaction: discord.Interaction, button: discord.ui.Button):
        if (interaction.user == self.receiver and self.refund_initiator == self.sender) or (interaction.user == self.sender and self.refund_initiator == self.receiver):
            embed = discord.Embed(
                title="Refund Confirmed",
                description=(f"- 💸 **Payment Is Now Released :** `{self.amount} USD`\n\n- Please Provide Your Ltc Address."),
                color=embed_color
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            

            for child in self.children:
                child.disabled = True
            await interaction.message.edit(view=self)

            await interaction.channel.send(f"{self.sender.mention}", embed=embed)

            def check(m):
                return m.author == self.sender and m.channel == interaction.channel

            try:
                # Keep prompting for LTC address until a valid one is provided
                transaction_successful = False
                while not transaction_successful:
                    msg = await interaction.client.wait_for('message', check=check, timeout=None)
                    ltc_address = msg.content.strip()
                    await interaction.channel.send(f"**> LTC ADDRESS :** `{ltc_address}`.")

                    # Get the deal ID from the channel's topic
                    deal_id = interaction.channel.topic if interaction.channel.topic else "Unknown Deal ID"

                    # Validate LTC address format (simple check)
                    if not ltc_address.startswith('L') or len(ltc_address) < 26 or len(ltc_address) > 35:
                        error_embed = discord.Embed(
                            title="Invalid LTC Address",
                            description="The address you provided does not appear to be a valid Litecoin address.\n\n**Please provide a valid Litecoin address.**\n\nA Litecoin address should start with 'L' and be between 26-35 characters.",
                            color=discord.Color.red()
                        )
                        await interaction.channel.send(f"{self.sender.mention}", embed=error_embed)
                        continue

                    # Send LTC and get the transaction ID
                    result = await send_ltc(ltc_address, self.amount, interaction, deal_id)
                    
                    # If the transaction was successful (result is not None), break the loop
                    if result is not None:
                        transaction_successful = True
                    else:
                        # If transaction failed, ask for a new address
                        retry_embed = discord.Embed(
                            title="Transaction Failed",
                            description="Failed to send LTC. The address may be invalid or there was a network error.\n\n**Please provide a different Litecoin address.**",
                            color=discord.Color.red()
                        )
                        await interaction.channel.send(f"{self.sender.mention}", embed=retry_embed)
                    
            except asyncio.TimeoutError:
                await interaction.channel.send(f"{self.sender.mention}, you did not provide an LTC address in time. Please try again.")
        else:
            embed = discord.Embed(
                title="Unauthorized Action",
                description="> **You are not authorized to confirm this refund.**",
                color=embed_color
            )
            embed.set_footer(text=footer_text, icon_url=icon_url)
            embed.set_thumbnail(url=thumbnail_url)
            await interaction.response.send_message(embed=embed, ephemeral=True)




# Read admin role ID from config
admin_role_id = int(config.get('RoleSettings', 'admin_role_id'))

@bot.tree.command(name="release", description="Release LTC to a specified address for a given deal")
async def release(interaction: discord.Interaction, deal_id: str, ltc_address: str, ltc_amount: float = None):
    await interaction.response.defer()  # Prevents interaction timeout

    guild = interaction.guild
    member = interaction.user  # The user who invoked the command

    # Debugging: Print role IDs
    print(f"User ID: {member.id}")
    print(f"User Roles: {[role.id for role in member.roles]}")
    print(f"Required Admin Role ID: {admin_role_id}")

    # Check if the member has the required role
    if admin_role_id not in [role.id for role in member.roles]:
        print("❌ User does NOT have the required role!")
        await interaction.followup.send("❌ You do not have the required role to use this command.", ephemeral=True)
        return

    print("✅ User has the required role!")

    # Load the deal data from Database/Data.json
    try:
        with open('Database/Data.json', 'r') as f:
            data = json.load(f)
    except FileNotFoundError:
        print("❌ Database file not found!")
        await interaction.followup.send("❌ Database file not found.", ephemeral=True)
        return

    deal_data = data.get(deal_id)

    if not deal_data:
        print(f"❌ Deal ID `{deal_id}` not found!")
        await interaction.followup.send(f"❌ Deal ID `{deal_id}` not found.", ephemeral=True)
        return

    # Retrieve LTC amount from the deal if not provided
    if ltc_amount is None:
        ltc_amount = deal_data.get("received_amount_ltc", 0.0)
        if ltc_amount is None:
            print(f"❌ LTC amount not found for deal ID `{deal_id}`!")
            await interaction.followup.send(f"❌ LTC amount not found for deal ID `{deal_id}`.", ephemeral=True)
            return

    # Send confirmation message before processing the transaction
    await interaction.followup.send(f"✅ Processing release of `{ltc_amount} LTC` to `{ltc_address}` for deal `{deal_id}`...")
    
    # Call your `send_ltc` function to process the transaction
    print(f"🚀 Sending {ltc_amount} LTC to {ltc_address} for deal `{deal_id}`...")
    await send_ltc(ltc_address, ltc_amount, interaction, deal_id)
    
    # Note: We don't send a followup message here because the channel will be deleted by send_ltc



@bot.tree.command(name="transcript", description="Generate a transcript of this channel")
async def transcript(interaction: discord.Interaction):
    channel = interaction.channel

    # Notify the user that transcript generation has started
    await interaction.response.send_message("Generating transcript, please wait...")

    messages = []
    async for message in channel.history(limit=None):
        messages.append(message)

    # Now pass the messages to raw_export
    transcript = await chat_exporter.raw_export(channel, messages)

    if transcript is None:
        await interaction.channel.send("Unable to generate the transcript. Please try again.")
        return

    # Define the transcript file path
    file_name = f"{channel.name}-transcript.html"
    file_path = f"Database/Transcripts/{file_name}"

    # Create the folder if it doesn't exist
    os.makedirs(os.path.dirname(file_path), exist_ok=True)

    # Save the transcript to an HTML file
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(transcript)

    # Send the transcript as a file to the user in the channel
    with open(file_path, "rb") as f:
        await interaction.channel.send(file=discord.File(f, file_name))




@bot.tree.command(name="delete", description="Delete this channel (Admin Only)")
async def delete(interaction: discord.Interaction):
    admin_role = interaction.guild.get_role(admin_role_id)
    if admin_role not in interaction.user.roles:
        await interaction.response.send_message("You do not have permission to use this command.", ephemeral=True)
        return

    if interaction.channel.category and interaction.channel.category.id == category_id:
        # Defer the response first
        await interaction.response.defer()
        
        embed = discord.Embed(
            title="Channel Deletion",
            description="This channel will be deleted in **5 seconds**.",
            color=embed_color
        )
        
        # Use followup instead of response.send_message
        await interaction.followup.send(embed=embed)
        await asyncio.sleep(5)
        await interaction.channel.delete(reason="Deleted by admin command.")
    else:
        await interaction.response.send_message("This channel cannot be deleted because it is not in the specified category.", ephemeral=True)



@bot.tree.command(name="profile", description="Show user exchange profile")
async def profile(interaction: discord.Interaction, user: discord.Member = None):
    user = user or interaction.user  # Default to the command invoker if no user is mentioned

    user_data_file = 'Database/User.json'
    
    try:
        with open(user_data_file, 'r') as f:
            user_data = json.load(f)
    except FileNotFoundError:
        user_data = {}

    user_info = user_data.get(str(user.id), None)

    if user_info is None:
        embed = discord.Embed(
            title="Profile Not Found",
            description=f"No exchange data found for {user.mention}.",
            color=embed_color
        )
        await interaction.response.send_message(embed=embed)
        return

    total_spent = user_info.get('total_spent', 0)
    total_earned = user_info.get('total_earned', 0)

    embed = discord.Embed(
        title=f"{user.name}'s Profile",
        color=embed_color
    )
    embed.add_field(name="Total Spent (USD)", value=f"${total_spent:.3f}", inline=False)
    embed.add_field(name="Total Earned (USD)", value=f"${total_earned:.3f}", inline=False)
    embed.set_thumbnail(url=user.avatar.url)  # User's avatar
    embed.set_footer(text=f"Requested by {interaction.user.name}", icon_url=interaction.user.avatar.url)

    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="about", description="Displays bot statistics and specs.")
async def about(interaction: discord.Interaction):
    uptime = datetime.datetime.now() - start_time
    total_seconds = int(uptime.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    cpu_usage = psutil.cpu_percent(interval=1)
    ram_usage = psutil.virtual_memory().percent
    ping = round(bot.latency * 1000)  # Latency in milliseconds

    try:
        with open('Database/DealStats.json', 'r') as f:
            data = json.load(f)
            total_deals_completed = data.get("total_deals", 0)
            total_amount_deals = data.get("total_amount_usd", 0.0)
    except Exception as e:
        print(f"Error loading deal stats: {e}")
        total_deals_completed = 0
        total_amount_deals = 0.0

    # Read the developer tag from the config file
    developer_tag = config['Developer']['developer_tag']

    embed = discord.Embed(
        title="Bot Statistics",
        description="Here are the current statistics and specifications of the bot.",
        color=embed_color
    )
    embed.add_field(name="Ping", value=f"{ping} ms", inline=True)
    embed.add_field(name="Uptime", value=f"{hours}h {minutes}m {seconds}s", inline=True)
    embed.add_field(name="CPU Usage", value=f"{cpu_usage}%", inline=True)
    embed.add_field(name="RAM Usage", value=f"{ram_usage}%", inline=True)
    embed.add_field(name="Developer Tag", value=developer_tag, inline=True)
    embed.add_field(name="Py Version", value=f"{platform.python_version()}", inline=True)
    
    embed.set_footer(text=footer_text, icon_url=icon_url)
    embed.set_thumbnail(url=thumbnail_url)

    await interaction.response.send_message(embed=embed)

    
@bot.tree.command(name="statistics", description="Displays statistics about deals.")
async def statistics(interaction: discord.Interaction):
    try:
        with open('Database/DealStats.json', 'r') as f:
            data = json.load(f)
            total_deals_completed = data.get("total_deals", 0)
            total_amount_deals = data.get("total_amount_usd", 0.0)
    except Exception as e:
        print(f"Error loading deal stats: {e}")
        total_deals_completed = 0
        total_amount_deals = 0.0

    python_version = platform.python_version()
    developer_tag = "Developer: YourName"  # Replace with actual developer name

    embed = discord.Embed(
        title="Deal Statistics",
        description=(
            f"- Total Deals : **{total_deals_completed}**\n"
            f"- Total Amount : **${total_amount_deals:.2f}**"
        ),
        color=embed_color
    )

    embed.set_footer(text=footer_text, icon_url=icon_url)
    embed.set_thumbnail(url=thumbnail_url)

    await interaction.response.send_message(embed=embed)


    
bot.run(os.environ.get("TOKEN") or config['Token']['TOKEN'], reconnect=True)
